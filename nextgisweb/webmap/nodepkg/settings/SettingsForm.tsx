import { useState } from "react";
import type { FC } from "react";

import {
  Button,
  Col,
  Form,
  Input,
  InputNumber,
  Row,
  Select,
  Space,
  Switch,
  Typography,
} from "@nextgisweb/gui/antd";
import type { OptionType } from "@nextgisweb/gui/antd";
import { gettext } from "@nextgisweb/pyramid/i18n";
import { registry as panoramaRegistry } from "@nextgisweb/webmap/panorama/provider/registry";
import type {
  PanoramaProviderIdentity,
  WebMapCSettingsUpdate,
} from "@nextgisweb/webmap/type/api";

import { LegendSymbolsSelect, msgLegendSymbolsLabel } from "../component";

import { PanoramaSettings } from "./PanoramaSettings";
import {
  AddressGeocoderOptions,
  CoordinateOrderOptions,
  DegreeFormatOptions,
  UnitsAreaOptions,
  UnitsLengthOptions,
} from "./select-options";

import { SaveOutlined, WarningOutlined } from "@ant-design/icons";

const { Title } = Typography;

const INPUT_DEFAULT_WIDTH = { width: "100%" };

interface SettingsFormProps {
  onFinish: (values: WebMapCSettingsUpdate) => void;
  initialValues?: WebMapCSettingsUpdate;
  srsOptions: OptionType[];
  status: string;
}

export const SettingsForm: FC<SettingsFormProps> = ({
  onFinish,
  initialValues,
  srsOptions,
  status,
}) => {
  const [geocoder, setGeocoder] = useState<
    WebMapCSettingsUpdate["address_geocoder"]
  >(initialValues?.address_geocoder || "nominatim");

  const [panorama, setPanorama] = useState<PanoramaProviderIdentity[]>(() =>
    panoramaRegistry
      .queryAll()
      .map((p) => p.identity)
      .filter((identity) => identity in (initialValues?.panorama?.keys ?? {}))
  );

  const onValuesChange = (allValues: WebMapCSettingsUpdate) => {
    if ("address_geocoder" in allValues) {
      setGeocoder(allValues.address_geocoder);
    }
  };

  const onFormFinish = (values: WebMapCSettingsUpdate) => {
    const keys = Object.fromEntries(
      panorama.map((identity) => [
        identity,
        values.panorama?.keys?.[identity] ?? "",
      ])
    );
    onFinish({
      ...values,
      panorama: {
        enabled: values.panorama?.enabled ?? false,
        provider: values.panorama?.provider ?? null,
        keys,
      },
    });
  };

  return (
    <Form
      name="webmap_settings"
      className="webmap-settings-form"
      initialValues={initialValues}
      onFinish={onFormFinish}
      onValuesChange={onValuesChange}
      layout="vertical"
    >
      <Row>
        <Col xs={24} sm={12} md={8}>
          <Form.Item>
            <Space orientation="horizontal">
              <Form.Item noStyle name="hide_nav_menu" valuePropName="checked">
                <Switch />
              </Form.Item>
              {gettext("Hide navigation menu for guest")}
            </Space>
          </Form.Item>
        </Col>
      </Row>
      <Row gutter={16}>
        <Col xs={24} sm={12} md={8}>
          <Form.Item name="legend_symbols" label={msgLegendSymbolsLabel}>
            <LegendSymbolsSelect
              style={INPUT_DEFAULT_WIDTH}
              allowClear={true}
            />
          </Form.Item>
        </Col>
      </Row>

      <Title level={4}>{gettext("Identification")}</Title>

      <Row gutter={16}>
        <Col xs={24} sm={12} md={8}>
          <Form.Item>
            <Space orientation="horizontal">
              <Form.Item
                noStyle
                name="identify_attributes"
                valuePropName="checked"
              >
                <Switch />
              </Form.Item>
              {gettext("Show feature attributes")}
            </Space>
          </Form.Item>
        </Col>
        <Col xs={24} sm={12} md={8}>
          <Form.Item>
            <Space orientation="horizontal">
              <Form.Item
                noStyle
                name="show_geometry_info"
                valuePropName="checked"
              >
                <Switch />
              </Form.Item>
              {gettext("Show geometry info")}
            </Space>
          </Form.Item>
        </Col>
      </Row>

      <Row gutter={16}>
        <Col xs={24} sm={12} md={8}>
          <Form.Item
            name="identify_radius"
            label={gettext("Radius, px")}
            rules={[
              {
                required: true,
              },
            ]}
          >
            <InputNumber min={1} style={INPUT_DEFAULT_WIDTH} />
          </Form.Item>
        </Col>
      </Row>

      <Title level={4}>{gettext("Measurement")}</Title>

      <Row gutter={16}>
        <Col xs={24} sm={12} md={8}>
          <Form.Item name="units_length" label={gettext("Length units")}>
            <Select options={UnitsLengthOptions} style={INPUT_DEFAULT_WIDTH} />
          </Form.Item>
        </Col>
        <Col xs={24} sm={12} md={8}>
          <Form.Item name="units_area" label={gettext("Area units")}>
            <Select options={UnitsAreaOptions} style={INPUT_DEFAULT_WIDTH} />
          </Form.Item>
        </Col>
        <Col xs={24} sm={12} md={8}>
          <Form.Item name="degree_format" label={gettext("Degree format")}>
            <Select options={DegreeFormatOptions} style={INPUT_DEFAULT_WIDTH} />
          </Form.Item>
        </Col>
      </Row>

      <Row gutter={16}>
        <Col xs={24} sm={12}>
          <Form.Item name="measurement_srid" label={gettext("Measurement SRS")}>
            <Select options={srsOptions} style={INPUT_DEFAULT_WIDTH} />
          </Form.Item>
        </Col>
        <Col xs={24} sm={12}>
          <Form.Item
            name="coordinate_order"
            label={gettext("Coordinate order")}
          >
            <Select
              options={CoordinateOrderOptions}
              style={INPUT_DEFAULT_WIDTH}
            />
          </Form.Item>
        </Col>
      </Row>

      <Title level={4}>{gettext("Address search")}</Title>

      <Row gutter={16}>
        <Col xs={24} sm={12} md={8}>
          <Form.Item>
            <Space orientation="horizontal">
              <Form.Item
                noStyle
                name="address_search_enabled"
                valuePropName="checked"
              >
                <Switch />
              </Form.Item>
              {gettext("Enable")}
            </Space>
          </Form.Item>
        </Col>
        <Col xs={24} sm={12} md={16}>
          <Form.Item>
            <Space orientation="horizontal">
              <Form.Item
                noStyle
                name="address_search_extent"
                valuePropName="checked"
              >
                <Switch />
              </Form.Item>
              {gettext("Limit by web map initial extent")}
            </Space>
          </Form.Item>
        </Col>
      </Row>

      <Row gutter={16}>
        <Col xs={24} sm={12} md={8}>
          <Form.Item name="address_geocoder" label={gettext("Provider")}>
            <Select
              options={AddressGeocoderOptions}
              style={INPUT_DEFAULT_WIDTH}
            />
          </Form.Item>
        </Col>
        <Col xs={24} sm={12} md={16}>
          {geocoder === "nominatim" ? (
            <Form.Item
              name="nominatim_countrycodes"
              label={gettext("Limit search results to countries")}
              rules={[
                {
                  pattern: new RegExp(
                    /^(?:(?:[A-Za-z]+)(?:-[A-Za-z]+)?(?:,|$))+(?<!,)$/
                  ),
                  message: (
                    <div>
                      {gettext("Invalid countries. For example ru or gb,de")}
                    </div>
                  ),
                },
              ]}
            >
              <Input style={INPUT_DEFAULT_WIDTH} />
            </Form.Item>
          ) : (
            <Form.Item
              name="yandex_api_geocoder_key"
              label={gettext("Yandex.Maps API Geocoder Key")}
              rules={[
                { required: true, message: gettext("API key is required") },
              ]}
            >
              <Input style={INPUT_DEFAULT_WIDTH} />
            </Form.Item>
          )}
        </Col>
      </Row>

      <Title level={4}>{gettext("Search panorama")}</Title>

      <PanoramaSettings value={panorama} onChange={setPanorama} />

      <Row className="row-submit">
        <Col>
          <Button
            htmlType="submit"
            type={"primary"}
            danger={status === "saved-error"}
            icon={
              status === "saved-error" ? <WarningOutlined /> : <SaveOutlined />
            }
            loading={status === "saving"}
          >
            {gettext("Save")}
          </Button>
        </Col>
      </Row>
    </Form>
  );
};
